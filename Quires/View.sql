
-- 1- order_recommendations
CREATE OR ALTER VIEW order_recommendations AS
SELECT final."Created ID",orders."تاريخ الطلب",orders."رقم الطلب",
orders."اسم العميل",orders."الجوال",orders."المدينة",orders."التركيز",
final."SKU",perfumes.[اسم الصنف عند جوهرة الطيب],final."score",orders.[الاسم على الزجاجة], orders.file_name
from final join orders 
on final."Created ID"=orders."Created ID"
join perfumes on perfumes.SKU=final.SKU

select * from order_recommendations

------------------------------------------------------------------------------------------------------------

--2- top_perfumes (top 10)

CREATE OR ALTER VIEW top_perfumes AS
select TOP 10 perfumes.[اسم الصنف عند جوهرة الطيب] AS 'اسم العطر',final.SKU,count(final.SKU) as 'الكمية'  from final join perfumes
on perfumes.SKU=final.SKU
group by perfumes.[اسم الصنف عند جوهرة الطيب],final.SKU
order by count(final.SKU) desc 

select * from top_perfumes

------------------------------------------------------------------------------------------------------------

--3- top_customers (top 10)

CREATE OR ALTER VIEW top_customers AS
select TOP 10 orders.[اسم العميل],count(orders.الجوال) as 'عدد العطور'  from orders 
group by orders.[اسم العميل]
order by count(orders.الجوال) desc 

select * from top_customers


------------------------------------------------------------------------------------------------------------

--3- top_ingredients (top 10)

CREATE OR ALTER VIEW top_ingredients AS
select TOP 10 ingredients.[اسم المكون],count(orders_ingredients.[رقم المكون]) as 'عدد مرات الطلب'  
from ingredients join  orders_ingredients 
on ingredients.[رقم المكون]=orders_ingredients.[رقم المكون]
group by ingredients.[اسم المكون]
order by count(orders_ingredients.[رقم المكون]) desc 

select * from top_ingredients

------------------------------------------------------------------------------------------------------------

